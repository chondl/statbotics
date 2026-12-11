import React from "react";

import { CURR_YEAR } from "../constants";
import { TeamIcon } from "./TeamIcon";
import { Option } from "./multiSelect";
import { teamOfOption } from "./teamIconLookup";

// A search option with the team's icon before its label (item 5). Search shows the
// current season's icons. Options that are not teams render as before.
export const TeamSearchOption = (props: any) => {
  const team = teamOfOption(props?.data?.value);
  if (team === null) return <Option {...props} />;
  return (
    <Option {...props}>
      <div className="flex items-center gap-2">
        <TeamIcon team={team} year={CURR_YEAR} size={20} />
        <span>{props.children}</span>
      </div>
    </Option>
  );
};

export default TeamSearchOption;
